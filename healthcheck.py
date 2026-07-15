from database import initialize_database,row
def main():
    initialize_database()
    status=row("SELECT * FROM worker_status WHERE id=1")
    print(status)
if __name__=="__main__": main()
